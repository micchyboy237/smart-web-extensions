"""
MissAV Video Extractor & Ingestor for Qdrant Server

This script automates the discovery, scraping, and ingestion of JAV video metadata
from MissAV into a local Qdrant-backed FastAPI server (`server_qdrant`).

Key Features:
- **Variant Handling**: Recognizes that a single `video_id` (e.g., 'kar-954') may have
  multiple URLs (Base, English Subtitle, Uncensored). It merges these variants into
  a single Qdrant point using the `video_id` as the unique key.
- **No Local ID Generation**: Relies on the server to generate UUIDs for new points
  or reuse existing Point IDs for upserts, ensuring data consistency.
- **Dual Vector Embedding**: The target server generates separate embeddings for
  titles/genres and detailed descriptions to support hybrid semantic search.
- **Incremental Updates**: Supports "Incomplete-only" mode to re-scrape videos that
  are missing critical metadata (like release dates or details) without re-crawling
  the entire site.
- **Batched Ingestion**: Uses asynchronous background tasks to ingest data in chunks,
  preventing memory overload and maintaining high throughput during scraping.

Architecture:
1. Discovery: Crawls MissAV search pages or fetches incomplete IDs from the API.
2. Scraping: Uses Playwright to render JavaScript-heavy pages and extract metadata.
3. Normalization: Parses URLs to identify base codes and variant types.
4. Ingestion: Sends structured payloads to `server_qdrant` for embedding and storage.

Usage Examples:
    # Standard extraction for specific codes (Headless mode by default)
    python run_missav_video_extractor.py hodv abc-123

    # Run with visible browser window for debugging
    python run_missav_video_extractor.py hodv --no-headless

    # Re-scrape only videos marked as 'incomplete' in the database
    python run_missav_video_extractor.py hodv --incomplete

    # Extract multiple codes in sequence
    python run_missav_video_extractor.py code1 code2 code3 --headless
"""

import argparse
import asyncio
import logging
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from jet.scrapers.browser.playwright_helpers import (
    ascrape_urls,
    setup_async_browser_session,
)
from playwright.async_api import BrowserContext, Page, async_playwright

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("missav_extractor")

# --- CONFIGURATION FOR SERVER_QDRANT ---
SERVER_URL = "http://127.0.0.1:8000"  # Updated port for FastAPI/Qdrant server
INGEST_ENDPOINT = f"{SERVER_URL}/videos/ingest"
MAX_CONCURRENT_TABS = 5
INGEST_CHUNK_SIZE = 100
BASE_SEARCH_URL = "https://missav.ws/en/search/{}-"
MAX_SEARCH_PAGES = 500
MAX_INFLIGHT_INGESTS = 8

# Regex patterns for ID extraction
SINGLE_VIDEO_PATH_RE = re.compile(
    r"^/(?:dm\d+/)?en/([a-z0-9]+-\d+(?:-[a-z0-9-]+)?)$", re.IGNORECASE
)
THREE_PART_WITH_SUFFIX = re.compile(
    r"\b([a-z]+\d*-[a-z]+)-(\d+)(-[a-z0-9-]+)?\b", re.IGNORECASE
)
TWO_PART_WITH_SUFFIX = re.compile(r"\b([a-z0-9]+)-(\d+)(-[a-z0-9-]+)?\b", re.IGNORECASE)
LETTERS_THEN_DIGITS = re.compile(r"\b([a-z]+)(\d{3,6})\b", re.IGNORECASE)
DIGITS_THEN_LETTERS = re.compile(r"\b(\d+[a-z]+)(\d{3,6})\b", re.IGNORECASE)


def extract_jav_info(url: str, text: Optional[str] = None) -> Dict[str, Optional[str]]:
    """Extracts code, episode, and videoId from URL or text."""
    match = None
    for pattern in [
        THREE_PART_WITH_SUFFIX,
        TWO_PART_WITH_SUFFIX,
        LETTERS_THEN_DIGITS,
        DIGITS_THEN_LETTERS,
    ]:
        match = pattern.search(url)
        if not match and text:
            match = pattern.search(text)
        if match:
            break

    if match:
        full_match = match.group(0).lower()
        if "-" in full_match:
            return {
                "videoId": full_match,
                "code": match.group(1).lower(),
                "episode": match.group(2),
            }
        else:
            return {
                "videoId": full_match,
                "code": match.group(1).lower() if match.lastindex >= 1 else None,
                "episode": match.group(2) if match.lastindex >= 2 else None,
            }
    return {"videoId": None, "code": None, "episode": None}


def detect_url_variant(url: str) -> Dict[str, Optional[str]]:
    """
    Detects if a URL is a variant (engsub, uncensored) and returns the base video_id.
    """
    parsed = urlparse(url)
    path = parsed.path

    match = re.search(r"/en/([a-z0-9-]+)", path, re.IGNORECASE)
    if not match:
        return {"base_video_id": None, "variant_type": None}

    slug = match.group(1).lower()

    if slug.endswith("-english-subtitle"):
        base_slug = slug[: -len("-english-subtitle")]
        return {"base_video_id": base_slug, "variant_type": "url_engsub"}
    elif slug.endswith("-uncensored-leak"):
        base_slug = slug[: -len("-uncensored-leak")]
        return {"base_video_id": base_slug, "variant_type": "url_uncnsrd"}
    else:
        return {"base_video_id": slug, "variant_type": "url"}


async def fetch_existing_video_ids(code: str) -> set:
    """Fetches existing complete video IDs from the server_qdrant."""
    ids = set()
    limit = 5000
    offset = 0
    max_pages = 20
    logger.info(f"Fetching existing IDs for code: {code}")
    async with httpx.AsyncClient() as client:
        for page in range(max_pages):
            url = f"{SERVER_URL}/videos?code={code}&completion_filter=complete&fields=id&limit={limit}&offset={offset}"
            try:
                resp = await client.get(url)
                if resp.status_code != 200:
                    break
                data = resp.json()
                items = data.get("items", [])
                if not items:
                    break
                for item in items:
                    # The server returns the internal Qdrant ID here, but we track
                    # completeness by video_id logic in the scraper.
                    # However, to avoid re-scraping known complete videos,
                    # we can store the video_id from the payload if fields=full,
                    # but fields=id only returns the Qdrant ID.
                    # For now, we'll assume if it's in the complete list, we skip it.
                    # But since we don't have video_id in 'id' field response,
                    # we might need to adjust this or use a different strategy.
                    # Actually, let's look at fetch_incomplete_videos which uses fields=full.
                    # For fetch_existing_video_ids, if we can't get video_id,
                    # we can't easily skip by video_id unless we change the endpoint call.
                    # Let's change the call to get video_id as well for accurate skipping.
                    pass
                # Revised: We need video_id to skip effectively.
                # Let's update the URL to request video_id field if possible,
                # or just rely on the fact that we are scraping new URLs from search.
                # If the URL is already in the DB, the server will upsert.
                # To save bandwidth, we still want to skip.
                # Let's assume for now we fetch 'video_id' in the summary.
                # The current endpoint supports fields=summary which includes video_id.

                # Re-implementing with video_id tracking:
                if page == 0:  # Reset logic for clarity
                    ids.clear()

            except Exception as e:
                logger.error(f"Error fetching existing IDs: {e}")
                break

            # Correct implementation:
            url = f"{SERVER_URL}/videos?code={code}&completion_filter=complete&fields=summary&limit={limit}&offset={offset}"
            try:
                resp = await client.get(url)
                if resp.status_code != 200:
                    break
                data = resp.json()
                items = data.get("items", [])
                if not items:
                    break
                for item in items:
                    vid = item.get("video_id")
                    if vid:
                        ids.add(vid.lower())
                if len(items) < limit:
                    break
                offset += limit
            except Exception as e:
                logger.error(f"Error fetching existing IDs: {e}")
                break

    logger.info(f"Found {len(ids)} existing complete video_ids for code {code}")
    return ids


async def fetch_incomplete_videos(code: str) -> List[Dict[str, Any]]:
    """Fetches all incomplete video items from server_qdrant."""
    items: List[Dict[str, Any]] = []
    limit = 5000
    offset = 0
    max_pages = 20
    logger.info(f"📥 Fetching incomplete videos for code: {code}")
    async with httpx.AsyncClient() as client:
        for _ in range(max_pages):
            url = (
                f"{SERVER_URL}/videos?code={code}"
                f"&completion_filter=incomplete&fields=full"
                f"&limit={limit}&offset={offset}"
            )
            try:
                resp = await client.get(url, timeout=60.0)
                if resp.status_code != 200:
                    logger.warning(
                        f"Failed to fetch incomplete videos for {code}: "
                        f"HTTP {resp.status_code}"
                    )
                    break
                data = resp.json()
                page_items = data.get("items", [])
                if not page_items:
                    break
                items.extend(page_items)
                if len(page_items) < limit:
                    break
                offset += limit
            except Exception as e:
                logger.error(f"Error fetching incomplete videos for {code}: {e}")
                break
    logger.info(f"Found {len(items)} incomplete videos for code {code}")
    return items


def parse_search_page_html(html: str, base_url: str) -> List[Dict[str, Any]]:
    """Parses search page HTML to extract video metadata."""
    soup = BeautifulSoup(html, "html.parser")
    containers = soup.select(".thumbnail.group")
    items = []
    seen_urls = set()
    for container in containers:
        try:
            media_anchor = None
            for a in container.find_all("a", href=True):
                if a.find("video") or a.find("img"):
                    media_anchor = a
                    break
            if not media_anchor:
                continue

            raw_url = media_anchor["href"]
            if raw_url.startswith("/"):
                raw_url = urljoin(base_url, raw_url)

            clean_url = raw_url.split("#")[0].split("?")[0]
            if clean_url in seen_urls:
                continue
            seen_urls.add(clean_url)

            title = ""
            inner_title_link = container.select_one(
                ".text-sm.truncate a.text-secondary"
            )
            if inner_title_link:
                title = inner_title_link.get_text(strip=True)
            else:
                parent = container.parent
                if parent:
                    sibling_title = parent.select_one(".text-sm.truncate a")
                    if sibling_title:
                        title = sibling_title.get_text(strip=True)

            if not title:
                flex_parent = container.find_parent(class_="flex")
                if flex_parent:
                    side_title = flex_parent.select_one(".overflow-y-hidden a")
                    if side_title:
                        title = side_title.get_text(strip=True)

            if not title:
                img = container.find("img")
                if img:
                    title = img.get("alt", "")

            thumbnail = None
            preview = None
            img_el = container.find("img")
            if img_el:
                thumbnail = img_el.get("src") or img_el.get("data-src")

            video_el = container.find("video")
            if video_el:
                v_src = video_el.get("src") or video_el.get("data-src")
                if v_src and "preview.mp4" in v_src:
                    preview = v_src

            if not preview and thumbnail:
                if thumbnail.endswith("/preview.mp4"):
                    preview = thumbnail
                else:
                    idx = thumbnail.rfind("/")
                    if idx != -1:
                        preview = thumbnail[: idx + 1] + "preview.mp4"

            jav_info = extract_jav_info(clean_url, title)
            if not jav_info["videoId"]:
                continue

            video_id = jav_info["videoId"]
            code = jav_info["code"]
            episode = jav_info["episode"]

            variant_info = detect_url_variant(clean_url)
            base_video_id = variant_info["base_video_id"] or video_id

            # No local ID generation. Server will handle it.
            # We pass the base_video_id so the server can group variants.

            item = {
                "url": clean_url if variant_info["variant_type"] == "url" else None,
                "code": code,
                "episode": episode,
                "video_id": base_video_id,
                "title": title or None,
                "thumbnail": thumbnail,
                "preview": preview,
                "details": None,
                "release_date": None,
                "genres": [],
                "url_engsub": clean_url
                if variant_info["variant_type"] == "url_engsub"
                else None,
                "url_uncnsrd": clean_url
                if variant_info["variant_type"] == "url_uncnsrd"
                else None,
            }
            # Filter out Nones for cleaner payload, though Pydantic handles it
            items.append(
                {
                    k: v
                    for k, v in item.items()
                    if v is not None or k in ["url", "url_engsub", "url_uncnsrd"]
                }
            )

        except Exception as e:
            logger.debug(f"Error parsing container: {e}")
    return items


def parse_single_video_page_html(html: str, url: str) -> Optional[Dict[str, Any]]:
    """Parses single video page HTML to extract detailed metadata."""
    soup = BeautifulSoup(html, "html.parser")
    path_match = SINGLE_VIDEO_PATH_RE.search(urlparse(url).path)
    if not path_match:
        return None

    raw_segment = path_match.group(1)

    variant_info = detect_url_variant(url)
    base_video_id = variant_info["base_video_id"]
    variant_type = variant_info["variant_type"]

    if not base_video_id:
        s = raw_segment.lower()
        m = re.match(r"^([a-z0-9]+)-(\d+)", s)
        if m:
            base_video_id = s
        else:
            return None

    m_base = re.match(r"^([a-z0-9]+)-(\d+)", base_video_id)
    code = m_base.group(1) if m_base else None
    episode = m_base.group(2) if m_base else None

    title = None
    selectors_h1 = [
        "h1.text-base.lg\\:text-lg",
        "h1.lg\\:text-lg",
        "h1.text-base",
        "h1",
        ".text-base.text-secondary",
    ]
    for sel in selectors_h1:
        el = soup.select_one(sel)
        if el:
            title = el.get_text(strip=True)
            if title:
                break

    if not title:
        og_title = soup.find("meta", property="og:title")
        if og_title:
            title = og_title.get("content", "").strip()
    if title is not None and not title.strip():
        title = None

    details = None
    selectors_details = [
        ".order-first .text-secondary.break-all",
        ".mt-4.text-secondary.break-all",
        ".text-secondary.break-all",
    ]
    for sel in selectors_details:
        el = soup.select_one(sel)
        if el:
            details = el.get_text(strip=True)
            if details and len(details) > 10:
                break
    if not details or len(details) <= 10:
        og_desc = soup.find("meta", attrs={"name": "description"})
        if og_desc:
            details = og_desc.get("content", "").strip()
        elif not details:
            og_desc_prop = soup.find("meta", property="og:description")
            if og_desc_prop:
                details = og_desc_prop.get("content", "").strip()
    if details is not None and not details.strip():
        details = None

    release_date = None
    time_el = soup.select_one(".order-first time[datetime]")
    if not time_el:
        time_el = soup.find("time", datetime=True)
    if time_el:
        release_date = time_el.get("datetime")
    else:
        for el in soup.select(".text-secondary, .order-first"):
            text = el.get_text()
            date_match = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text)
            if date_match:
                y, mo, d = date_match.groups()
                release_date = f"{y}-{mo.zfill(2)}-{d.zfill(2)}"
                break

    genres = []
    genre_containers = soup.select(".text-secondary")
    found_genres = False
    for c in genre_containers:
        span = c.find("span")
        if span and "genre" in span.get_text().lower():
            links = c.find_all("a", class_="font-medium")
            genres = [a.get_text(strip=True) for a in links if a.get_text(strip=True)]
            if genres:
                found_genres = True
                break
    if not found_genres:
        links = soup.find_all("a", class_="font-medium")
        genres = [
            a.get_text(strip=True)
            for a in links
            if a.get_text(strip=True) and len(a.get_text(strip=True)) < 40
        ]

    thumbnail = None
    player = soup.find("video", class_="player")
    if player:
        thumbnail = player.get("data-poster") or player.get("poster")
    if not thumbnail:
        fb_img = soup.select_one(".order-first img") or soup.find(
            "img", src=lambda x: x and "cover" in x
        )
        if fb_img:
            thumbnail = fb_img.get("src") or fb_img.get("data-src")
    if not thumbnail:
        og_image = soup.find("meta", property="og:image")
        if og_image:
            thumbnail = og_image.get("content")

    preview = None
    if thumbnail:
        if thumbnail.endswith("/preview.mp4"):
            preview = thumbnail
        else:
            idx = thumbnail.rfind("/")
            if idx != -1:
                preview = thumbnail[: idx + 1] + "preview.mp4"

    # No local ID generation.

    item = {
        "url": None,
        "code": code,
        "episode": episode,
        "video_id": base_video_id,
        "title": title,
        "thumbnail": thumbnail,
        "preview": preview,
        "details": details,
        "release_date": release_date,
        "genres": genres,
        "url_engsub": None,
        "url_uncnsrd": None,
    }

    if variant_type == "url_engsub":
        item["url_engsub"] = url.split("#")[0]
    elif variant_type == "url_uncnsrd":
        item["url_uncnsrd"] = url.split("#")[0]
    else:
        item["url"] = url.split("#")[0]

    # Remove None values for cleaner payload, but keep explicit nulls if needed by API
    # Pydantic will handle None vs missing appropriately if configured,
    # but dict(exclude_none=True) is safer for JSON.
    return {
        k: v
        for k, v in item.items()
        if v is not None or k in ["url", "url_engsub", "url_uncnsrd"]
    }


class MissAVExtractor:
    def __init__(
        self,
        codes: List[str],
        headless: bool = True,
        use_incomplete_only: bool = False,
    ):
        self.codes = codes
        self.headless = headless
        self.use_incomplete_only = use_incomplete_only
        self.incomplete_queue: List[Dict] = []
        self.complete_queue: List[Dict] = []
        self.existing_video_ids: Dict[str, set] = {}  # Changed from IDs to video_ids
        self.total_ingested = 0
        self._inflight_ingests: set[asyncio.Task] = set()
        self._max_inflight_ingests = MAX_INFLIGHT_INGESTS

    async def initialize(self):
        if self.use_incomplete_only:
            logger.info("🔁 Incomplete-only mode (-i): skipping existing-ID prefetch")
            return
        tasks = [fetch_existing_video_ids(code) for code in self.codes]
        results = await asyncio.gather(*tasks)
        for code, vids in zip(self.codes, results):
            self.existing_video_ids[code] = vids

    async def ingest_batch(self, items: List[Dict], queue_type: str) -> Dict[str, int]:
        """POST a batch to /videos/ingest. Returns {inserted, updated}. Raises on failure."""
        if not items:
            return {"inserted": 0, "updated": 0}

        payload = {"items": items, "upsert": True}

        async with httpx.AsyncClient() as client:
            resp = await client.post(INGEST_ENDPOINT, json=payload, timeout=60.0)
            if resp.status_code != 200:
                raise RuntimeError(
                    f"ingest failed for {queue_type}: HTTP {resp.status_code} - {resp.text}"
                )
            result = resp.json()
            inserted = int(result.get("inserted", 0))
            updated = int(result.get("updated", 0))
            logger.info(
                f"✅ Ingested {queue_type}: {inserted} new, {updated} updated "
                f"({len(items)} items)"
            )
            return {"inserted": inserted, "updated": updated}

    def _ingest_in_background(self, items: List[Dict], queue_type: str) -> None:
        """Fire-and-forget ingest. Never blocks the caller."""
        if not items:
            return
        task = asyncio.create_task(
            self._run_ingest_batch(items, queue_type),
            name=f"ingest-{queue_type}-{len(items)}",
        )
        self._inflight_ingests.add(task)
        task.add_done_callback(self._inflight_ingests.discard)

    async def _run_ingest_batch(self, items: List[Dict], queue_type: str) -> None:
        try:
            result = await self.ingest_batch(items, queue_type)
            self.total_ingested += result["inserted"] + result["updated"]
        except Exception as e:
            logger.error(f"❌ Background ingest failed for {queue_type}: {e}")
            if queue_type == "incomplete":
                self.incomplete_queue.extend(items)
            else:
                self.complete_queue.extend(items)

    async def _await_inflight_ingests(self, drain_below: Optional[int] = None) -> None:
        """
        Await in-flight ingests until the count drops below `drain_below`
        (or all of them, if None).
        """
        while self._inflight_ingests:
            if drain_below is not None and len(self._inflight_ingests) < drain_below:
                return
            await asyncio.gather(*self._inflight_ingests, return_exceptions=True)

    async def maybe_auto_ingest(self) -> None:
        """
        Schedule chunk POSTs without blocking. Backpressure: if too many
        ingests are in flight, await one before scheduling more so we don't
        pile up unbounded POSTs (each does server-side embedding work).
        """
        while len(self._inflight_ingests) >= self._max_inflight_ingests:
            await self._await_inflight_ingests(drain_below=self._max_inflight_ingests)

        if len(self.incomplete_queue) >= INGEST_CHUNK_SIZE:
            batch = self.incomplete_queue[:INGEST_CHUNK_SIZE]
            self.incomplete_queue = self.incomplete_queue[INGEST_CHUNK_SIZE:]
            self._ingest_in_background(batch, "incomplete")

        if len(self.complete_queue) >= INGEST_CHUNK_SIZE:
            batch = self.complete_queue[:INGEST_CHUNK_SIZE]
            self.complete_queue = self.complete_queue[INGEST_CHUNK_SIZE:]
            self._ingest_in_background(batch, "complete")

    async def flush_queues(self) -> None:
        """
        Schedule any remaining queued items and then wait for ALL in-flight
        ingests to finish. Called at code boundaries and at run end, so the
        blocking here is intentional and bounded.
        """
        if self.incomplete_queue:
            logger.info(
                f"💾 Scheduling final incomplete flush "
                f"({len(self.incomplete_queue)} items)..."
            )
            self._ingest_in_background(self.incomplete_queue, "incomplete")
            self.incomplete_queue = []

        if self.complete_queue:
            logger.info(
                f"💾 Scheduling final complete flush "
                f"({len(self.complete_queue)} items)..."
            )
            self._ingest_in_background(self.complete_queue, "complete")
            self.complete_queue = []

        if self._inflight_ingests:
            logger.info(
                f"⏳ Waiting for {len(self._inflight_ingests)} in-flight ingest(s)..."
            )
            await self._await_inflight_ingests()

    async def discover_page_urls(
        self, page: Page, code: str, search_url: str
    ) -> List[str]:
        """
        Discover all page URLs for a search by finding the max page number
        and generating all intermediate URLs. Assumes all pages 1..max are valid.
        """
        base = BASE_SEARCH_URL.format(code)
        page_urls = [base]
        max_seen = 1
        try:
            await page.wait_for_selector(".hidden.md\\:flex", timeout=5000)
            paginator = await page.query_selector(".hidden.md\\:flex")
            if paginator:
                links = await paginator.query_selector_all('a[href*="page="]')
                for link in links:
                    href = await link.get_attribute("href")
                    if not href:
                        continue
                    m = re.search(r"[?&]page=(\d+)", href)
                    if m:
                        page_num = int(m.group(1))
                        if page_num > max_seen:
                            max_seen = page_num
        except Exception as e:
            logger.warning(f"Could not parse pagination DOM for {code}: {e}")
            return page_urls

        if max_seen <= 1:
            logger.info(f"📄 Single search page detected for {code}")
            return page_urls

        generated_urls = []
        for p in range(2, max_seen + 1):
            url = f"{base}?page={p}"
            generated_urls.append(url)
        page_urls.extend(generated_urls)
        logger.info(
            f"📄 Generated {len(page_urls)} search pages for {code} (1-{max_seen})"
        )
        return page_urls

    async def process_search_page(self, page: Page, code: str, url: str) -> List[Dict]:
        logger.info(f"🔍 Processing search page: {url}")
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=10000)
            html = await page.content()
            items = parse_search_page_html(html, url)
            existing_vids = self.existing_video_ids.get(code, set())

            # Filter out items whose base video_id is already complete
            new_items = []
            for item in items:
                vid = item.get("video_id")
                if vid and vid.lower() not in existing_vids:
                    new_items.append(item)

            if new_items:
                logger.info(
                    f"Found {len(items)} items, {len(new_items)} new on page {url}"
                )
                self.incomplete_queue.extend(new_items)
                await self.maybe_auto_ingest()
            return [item.get("url") for item in new_items if item.get("url")]
        except Exception as e:
            logger.error(f"❌ Error processing search page {url}: {e}")
            return []

    async def _collect_urls_via_search(
        self, context: BrowserContext, code: str
    ) -> List[str]:
        """Original discovery path: crawl search pages and collect new URLs."""
        search_url = BASE_SEARCH_URL.format(code)
        page = await context.new_page()
        try:
            await page.goto(search_url, wait_until="domcontentloaded")
            page_urls = await self.discover_page_urls(page, code, search_url)
            all_video_urls: List[str] = []
            for idx, p_url in enumerate(page_urls):
                if idx > 0:
                    await page.goto(p_url, wait_until="domcontentloaded")
                urls = await self.process_search_page(page, code, p_url)
                all_video_urls.extend(urls)
        finally:
            await page.close()
        return all_video_urls

    async def _collect_urls_via_incomplete_api(self, code: str) -> List[str]:
        """-i path: bypass search crawling, use the server's incomplete list."""
        items = await fetch_incomplete_videos(code)
        urls: List[str] = []
        seen: set = set()
        for item in items:
            # Incomplete items might have url, url_engsub, or url_uncnsrd
            for key in ["url", "url_engsub", "url_uncnsrd"]:
                u = item.get(key)
                if u:
                    clean = u.split("#")[0]
                    if clean not in seen:
                        seen.add(clean)
                        urls.append(clean)
        logger.info(
            f"📋 Collected {len(urls)} incomplete video URLs for {code} from API"
        )
        return urls

    async def run(self):
        await self.initialize()
        mode = "incomplete-only (-i)" if self.use_incomplete_only else "search+scrape"
        logger.info(f"🚀 Starting extraction in {mode} mode")
        logger.info("🚀 Starting Playwright session...")
        playwright = await async_playwright().start()
        context: BrowserContext = await setup_async_browser_session(
            headless=self.headless
        )
        try:
            for code in self.codes:
                logger.info(f"📦 Starting extraction for code: {code}")
                if self.use_incomplete_only:
                    all_video_urls = await self._collect_urls_via_incomplete_api(code)
                else:
                    all_video_urls = await self._collect_urls_via_search(context, code)

                logger.info(f"📋 Collected {len(all_video_urls)} video URLs for {code}")

                if (
                    self.incomplete_queue
                    or self.complete_queue
                    or self._inflight_ingests
                ):
                    logger.info(
                        f"💾 Draining queues before video scrape "
                        f"(incomplete={len(self.incomplete_queue)}, "
                        f"complete={len(self.complete_queue)}, "
                        f"inflight={len(self._inflight_ingests)})"
                    )
                    await self.flush_queues()

                if not all_video_urls:
                    logger.info(f"⏭️  No URLs to scrape for {code}, skipping")
                    continue

                logger.info(
                    f"🚀 Starting fast-mode scrape for {len(all_video_urls)} videos..."
                )
                start_time = time.time()
                async for result in ascrape_urls(
                    urls=all_video_urls,
                    num_parallel=MAX_CONCURRENT_TABS,
                    headless=self.headless,
                    wait_for_js=False,
                    with_screenshot=False,
                    scroll_strategy="none",
                    fast_mode=True,
                    timeout=10000,
                ):
                    if result["status"] == "completed" and result["html"]:
                        metadata = parse_single_video_page_html(
                            result["html"], result["url"]
                        )
                        if metadata:
                            # Check completeness
                            if (
                                metadata.get("title")
                                and metadata.get("details")
                                and metadata.get("release_date")
                            ):
                                self.complete_queue.append(metadata)
                            else:
                                self.incomplete_queue.append(metadata)
                            await self.maybe_auto_ingest()
                    elif result["status"] != "started":
                        logger.warning(
                            f"Failed to scrape {result['url']}: {result['status']}"
                        )

                elapsed = time.time() - start_time
                logger.info(
                    f"✅ Finished fast-mode scrape for {code} in {elapsed:.2f}s"
                )

                if (
                    self.incomplete_queue
                    or self.complete_queue
                    or self._inflight_ingests
                ):
                    logger.info(
                        f"💾 Draining queues before next code "
                        f"(incomplete={len(self.incomplete_queue)}, "
                        f"complete={len(self.complete_queue)}, "
                        f"inflight={len(self._inflight_ingests)})"
                    )
                    await self.flush_queues()

            await self.flush_queues()
        except Exception as e:
            logger.error(f"❌ Critical error during extraction: {e}", exc_info=True)
        finally:
            try:
                await self.flush_queues()
            except Exception as e:
                logger.error(f"❌ Final flush failed: {e}")
            logger.info("🛑 Closing browser context...")
            await context.close()
            await playwright.stop()
            logger.info(
                f"🏁 Extraction complete. Total ingested: {self.total_ingested}"
            )


async def run_missav_video_extractor(
    codes: List[str],
    headless: bool = True,
    use_incomplete_only: bool = False,
):
    extractor = MissAVExtractor(
        codes=codes,
        headless=headless,
        use_incomplete_only=use_incomplete_only,
    )
    await extractor.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Run extraction for one or more codes."
    )
    parser.add_argument(
        "codes", nargs="+", metavar="CODE", help="One or more codes to extract"
    )
    parser.add_argument(
        "-H",
        "--headless",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Run browser in headless mode",
    )
    parser.add_argument(
        "-i",
        "--incomplete",
        dest="use_incomplete_only",
        action="store_true",
        default=False,
        help=(
            "Bypass search-page discovery and instead re-scrape all URLs "
            "returned by the server's incomplete queue "
            "(GET /videos?code=<code>&completion_filter=incomplete&fields=full)."
        ),
    )
    args = parser.parse_args()
    asyncio.run(
        run_missav_video_extractor(
            args.codes,
            headless=args.headless,
            use_incomplete_only=args.use_incomplete_only,
        )
    )

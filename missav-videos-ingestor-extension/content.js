// Lightweight Ingestor
let observer = null;
let currentData = [];
let retryTimeoutId = null;
let extractionTimeoutId = null;

// ====================== CONFIGURATION ======================
const INGESTION_ENDPOINT = "http://127.0.0.1:8000/api/ingest"; // Adjust to your server endpoint

// ====================== DOM HELPERS ======================

function findVideoWithPreviewContainer(element) {
  if (!element || element === document.body) return null;
  const hasVideo = element.querySelector("video") !== null;
  const hasImg = element.querySelector("img") !== null;
  if (hasVideo && hasImg) {
    return element;
  }
  return findVideoWithPreviewContainer(element.parentElement);
}

function getSrcOrDataSrc(element) {
  if (!element) return null;
  const tagName = element.tagName ? element.tagName.toUpperCase() : "";

  function isValidMediaUrl(url) {
    if (!url || typeof url !== "string") return false;
    const trimmed = url.trim();
    if (!trimmed) return false;
    if (/[()?:]/.test(trimmed) && /\s/.test(trimmed)) return false;
    if (
      trimmed.startsWith("javascript:") ||
      trimmed.startsWith("blob:") ||
      trimmed.startsWith("data:")
    )
      return false;
    if (!/^https?:\/\//i.test(trimmed)) return false;
    return true;
  }

  if (element.currentSrc) {
    const cs = element.currentSrc.trim();
    if (isValidMediaUrl(cs)) return cs;
  }
  const src = element.getAttribute("src");
  if (src && isValidMediaUrl(src)) return src.trim();
  const dataSrc = element.getAttribute("data-src");
  if (dataSrc && isValidMediaUrl(dataSrc)) return dataSrc.trim();

  if (tagName === "VIDEO") {
    const sourceEl = element.querySelector("source");
    if (sourceEl) {
      const sourceSrc = sourceEl.getAttribute("src");
      if (sourceSrc && isValidMediaUrl(sourceSrc)) return sourceSrc.trim();
    }
    const poster = element.getAttribute("poster");
    if (poster && isValidMediaUrl(poster)) return poster.trim();
  }
  return null;
}

// ====================== METADATA EXTRACTION ======================

function isSingleVideoPage() {
  const pathPattern = /\/(?:dm\d+\/)?(?:en|ja|zh|ko|th)\/([a-z0-9]+-\d+)/i;
  return pathPattern.test(window.location.pathname);
}

function extractDetails() {
  const selectors = [
    ".order-first .text-secondary.break-all",
    ".mt-4.text-secondary.break-all",
    "div[data-tab-content='details'] .text-secondary",
  ];
  for (const selector of selectors) {
    const el = document.querySelector(selector);
    if (el && el.innerText.trim().length > 0) {
      return el.innerText.trim();
    }
  }
  return null;
}

function extractReleaseDate() {
  const timeEl = document.querySelector(".order-first time[datetime]");
  if (timeEl) {
    return timeEl.getAttribute("datetime");
  }
  return null;
}

function extractGenres() {
  const genreContainers = document.querySelectorAll(".text-secondary");
  for (const container of genreContainers) {
    const span = container.querySelector("span");
    if (span && span.textContent.trim() === "Genre:") {
      const links = container.querySelectorAll("a.font-medium");
      return Array.from(links)
        .map((link) => link.textContent.trim())
        .filter((t) => t);
    }
  }
  return [];
}

function generatePreviewUrl(thumbnailUrl) {
  if (!thumbnailUrl || typeof thumbnailUrl !== "string") return null;
  if (thumbnailUrl.endsWith("/preview.mp4")) return thumbnailUrl;

  const lastSlashIndex = thumbnailUrl.lastIndexOf("/");
  if (lastSlashIndex === -1) return null;
  const baseUrl = thumbnailUrl.substring(0, lastSlashIndex + 1);
  return `${baseUrl}preview.mp4`;
}

// ====================== CORE EXTRACTION LOGIC ======================

function extractData() {
  console.log("[INGESTOR] 🔄 Starting data extraction...");
  const seen = new Map();
  const isSinglePage = isSingleVideoPage();

  let pageDetails = null;
  let pageReleaseDate = null;
  let pageGenres = [];
  let currentVideoId = null;

  // 1. Extract Global Properties (Only if Single Page)
  if (isSinglePage) {
    pageDetails = extractDetails();
    pageReleaseDate = extractReleaseDate();
    pageGenres = extractGenres();

    const pathMatch = window.location.pathname.match(
      /\/(?:dm\d+\/)?(?:en|ja|zh|ko|th)\/([a-z0-9]+-\d+)/i,
    );
    if (pathMatch) {
      currentVideoId = pathMatch[1].toLowerCase();

      // Extract Main Video
      const h1 = document.querySelector("h1.text-base, h1.lg\\:text-lg");
      if (h1) {
        const text = h1.innerText.trim();
        const url = window.location.href.split("#")[0];
        const { videoId, code, episode } = extractJavInfo(url, text);

        if (videoId && videoId.startsWith(currentVideoId)) {
          const id = generateIdFromUrl(url, videoId);

          const videoPlayer = document.querySelector("video.player");
          let thumbnail = null;
          if (videoPlayer) {
            thumbnail =
              videoPlayer.getAttribute("data-poster") ||
              videoPlayer.getAttribute("poster");
          }
          if (!thumbnail) {
            const fallbackImg = document.querySelector(".order-first img");
            if (fallbackImg) thumbnail = getSrcOrDataSrc(fallbackImg);
          }

          const item = {
            id,
            url,
            text,
            thumbnail,
            preview: generatePreviewUrl(thumbnail),
            videoId,
            code,
            episode,
            details: pageDetails,
            releaseDate: pageReleaseDate,
            genres: pageGenres,
            timestamp: Date.now(),
          };
          seen.set(id, item);
        }
      }
    }
  }

  // 2. Extract Related/List Videos
  const anchors = document.querySelectorAll(".text-secondary");
  Array.from(anchors).forEach((a) => {
    let url = a.href?.trim() || "";
    const text = a.textContent?.trim() || "";

    // Clean hash
    const hashIndex = url.indexOf("#");
    if (hashIndex !== -1) url = url.substring(0, hashIndex);

    if (!url || !text) return;

    const { videoId, code, episode } = extractJavInfo(url, text);
    if (!videoId) return;

    const id = generateIdFromUrl(url, videoId);
    if (seen.has(id)) return;

    const container = findVideoWithPreviewContainer(a);
    let thumbnail = null;
    let preview = null;

    if (container) {
      const img = container.querySelector("img");
      thumbnail = getSrcOrDataSrc(img);

      const video = container.querySelector("video");
      if (video) {
        preview = getSrcOrDataSrc(video);
      } else if (thumbnail) {
        preview = generatePreviewUrl(thumbnail);
      }
    }

    const isCurrentVideo = currentVideoId && videoId === currentVideoId;

    const item = {
      id,
      url,
      text,
      thumbnail,
      preview,
      videoId,
      code,
      episode,
      details: isCurrentVideo ? pageDetails : null,
      releaseDate: isCurrentVideo ? pageReleaseDate : null,
      genres: isCurrentVideo ? pageGenres : [],
      timestamp: Date.now(),
    };
    seen.set(id, item);
  });

  const data = Array.from(seen.values());
  console.log(
    `[INGESTOR] ✅ Extraction complete. ${data.length} unique items.`,
  );
  return data;
}

// ====================== INGESTION LOGIC ======================

async function ingestToServer(videos, attempt = 1) {
  if (!videos || videos.length === 0) return;

  const maxRetries = 3;
  const endpoint = "http://127.0.0.1:8000/api/videos/ingest"; // Match original endpoint path

  try {
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ videos }),
    });

    if (response.ok) {
      console.log(`[INGESTOR] ✅ Success (Attempt ${attempt})`);
    } else {
      throw new Error(`Status ${response.status}`);
    }
  } catch (error) {
    console.warn(`[INGESTOR] ⚠️ Attempt ${attempt} failed:`, error.message);

    if (attempt < maxRetries) {
      // Wait 1s, then 2s, then 4s
      const delay = 1000 * Math.pow(2, attempt - 1);
      console.log(`[INGESTOR] 🔄 Retrying in ${delay}ms...`);
      setTimeout(() => ingestToServer(videos, attempt + 1), delay);
    } else {
      console.error("[INGESTOR] ❌ Max retries reached. Data lost.");
    }
  }
}

// ====================== OBSERVER & DEBOUNCE ======================

function dataEquals(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

function startObserving() {
  if (observer) observer.disconnect();

  // Initial extraction
  currentData = extractData();
  if (currentData.length > 0) {
    ingestToServer(currentData);
  }

  observer = new MutationObserver(() => {
    if (extractionTimeoutId) clearTimeout(extractionTimeoutId);

    extractionTimeoutId = setTimeout(() => {
      const newData = extractData();
      if (!dataEquals(newData, currentData)) {
        console.log("[INGESTOR] 👁️ Mutation detected: Data changed");
        currentData = newData;
        if (newData.length > 0) {
          ingestToServer(newData);
        }
      }
    }, 1000); // Increased debounce slightly for stability
  });

  observer.observe(document.documentElement, {
    childList: true,
    subtree: true,
    attributes: true,
    characterData: true,
  });
}

// Start
console.log("[INGESTOR] 🚀 MissAV Video Ingestor Started");
startObserving();

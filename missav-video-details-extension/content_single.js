(function () {
  "use strict";

  const SINGLE_VIDEO_PATH_RE =
    /^\/(?:dm\d+\/)?en\/([a-z0-9]+-\d+(?:-[a-z0-9-]+)?)$/i;

  if (!SINGLE_VIDEO_PATH_RE.test(window.location.pathname)) {
    return;
  }

  window.__missavSingleRan = true;
  const LOG_PREFIX = "[MissAV-Single]";
  const DEBUG = true;

  function log(...args) {
    if (DEBUG) console.log(LOG_PREFIX, ...args);
  }

  function isValidMediaUrl(url) {
    if (!url || typeof url !== "string") return false;
    const t = url.trim();
    if (!t) return false;
    if (/[()?:]/.test(t) && /\s/.test(t)) return false;
    if (
      t.startsWith("javascript:") ||
      t.startsWith("blob:") ||
      t.startsWith("data:")
    )
      return false;
    if (!/^https?:\/\//i.test(t)) return false;
    return true;
  }

  function getSrcOrDataSrc(el) {
    if (!el) return null;
    if (el.currentSrc) {
      const cs = el.currentSrc.trim();
      if (isValidMediaUrl(cs)) return cs;
    }
    const s = el.getAttribute("src");
    if (s && isValidMediaUrl(s)) return s.trim();
    const d = el.getAttribute("data-src");
    if (d && isValidMediaUrl(d)) return d.trim();
    if (el.tagName === "VIDEO") {
      const p = el.getAttribute("poster");
      if (p && isValidMediaUrl(p)) return p.trim();
    }
    return null;
  }

  function generatePreviewUrl(thumb) {
    if (!thumb || typeof thumb !== "string") return null;
    if (thumb.endsWith("/preview.mp4")) return thumb;
    const i = thumb.lastIndexOf("/");
    if (i === -1) return null;
    return thumb.substring(0, i + 1) + "preview.mp4";
  }

  function generateIdFromUrl(url, videoId) {
    const inputStr = url || videoId;
    if (!inputStr) return "unknown-" + Date.now();

    let normalized = inputStr;
    try {
      const u = new URL(inputStr);
      if (u.protocol && u.hostname) {
        normalized = u.protocol + "//" + u.hostname + u.pathname;
      }
    } catch (e) {
      normalized = inputStr;
    }

    let hashVal = 0x811c9dc5;
    for (let i = 0; i < normalized.length; i++) {
      hashVal ^= normalized.charCodeAt(i);
      hashVal = Math.imul(hashVal, 0x01000193) >>> 0;
    }
    return "jav-" + (hashVal >>> 0).toString(36);
  }

  function extractVideoMetadata() {
    const url = window.location.href.split("#")[0];
    log(`Extracting metadata for: ${url}`);

    const pathMatch = window.location.pathname.match(SINGLE_VIDEO_PATH_RE);
    if (!pathMatch) return null;

    const rawSegment = pathMatch[1].toLowerCase();
    const m = rawSegment.match(/^([a-z0-9]+)-(\d+)/);
    if (!m) return null;

    const videoId = rawSegment;
    const code = m[1];
    const episode = m[2];

    // Title
    let title = null;
    const titleSelectors = [
      "h1.text-base.lg\\:text-lg",
      "h1.lg\\:text-lg",
      "h1.text-base",
      "h1",
      ".text-base.text-secondary",
    ];
    for (const sel of titleSelectors) {
      const el = document.querySelector(sel);
      if (el) {
        title = el.innerText.trim();
        if (title) break;
      }
    }
    if (!title) {
      const ogTitle = document.querySelector("meta[property='og:title']");
      if (ogTitle) title = ogTitle.getAttribute("content")?.trim();
    }

    // Details
    let details = null;
    const detailSelectors = [
      ".order-first .text-secondary.break-all",
      ".mt-4.text-secondary.break-all",
      ".text-secondary.break-all",
    ];
    for (const sel of detailSelectors) {
      const el = document.querySelector(sel);
      if (el) {
        details = el.innerText.trim();
        if (details && details.length > 10) break;
      }
    }
    if (!details || details.length <= 10) {
      const ogDesc = document.querySelector("meta[name='description']");
      if (ogDesc) details = ogDesc.getAttribute("content")?.trim();
      if (!details) {
        const ogDescProp = document.querySelector(
          "meta[property='og:description']",
        );
        if (ogDescProp) details = ogDescProp.getAttribute("content")?.trim();
      }
    }
    if (details && !details.trim()) details = null;

    // Release Date
    let releaseDate = null;
    const timeEl =
      document.querySelector(".order-first time[datetime]") ||
      document.querySelector("time[datetime]");
    if (timeEl) {
      releaseDate = timeEl.getAttribute("datetime");
    } else {
      // Fallback text parsing
      const elements = document.querySelectorAll(
        ".text-secondary, .order-first",
      );
      for (const el of elements) {
        const text = el.innerText;
        const dateMatch = text.match(/(\d{4})[-/](\d{1,2})[-/](\d{1,2})/);
        if (dateMatch) {
          const [, y, mo, d] = dateMatch;
          releaseDate = `${y}-${mo.padStart(2, "0")}-${d.padStart(2, "0")}`;
          break;
        }
      }
    }

    // Genres
    let genres = [];
    let foundGenres = false;
    const genreContainers = document.querySelectorAll(".text-secondary");
    for (const c of genreContainers) {
      const span = c.querySelector("span");
      if (span && span.innerText.toLowerCase().includes("genre")) {
        const links = c.querySelectorAll("a.font-medium");
        genres = Array.from(links)
          .map((a) => a.innerText.trim())
          .filter((t) => t);
        if (genres.length) {
          foundGenres = true;
          break;
        }
      }
    }
    if (!foundGenres) {
      const links = document.querySelectorAll("a.font-medium");
      genres = Array.from(links)
        .map((a) => a.innerText.trim())
        .filter((t) => t && t.length < 40);
    }

    // Thumbnail & Preview
    let thumbnail = null;
    const player = document.querySelector("video.player");
    if (player) {
      thumbnail =
        player.getAttribute("data-poster") || player.getAttribute("poster");
    }
    if (!thumbnail) {
      const fbImg =
        document.querySelector(".order-first img") ||
        document.querySelector("img[src*='cover']");
      if (fbImg) {
        thumbnail = getSrcOrDataSrc(fbImg);
      }
    }
    if (!thumbnail) {
      const ogImage = document.querySelector("meta[property='og:image']");
      if (ogImage) thumbnail = ogImage.getAttribute("content");
    }

    const preview = thumbnail ? generatePreviewUrl(thumbnail) : null;

    const id = generateIdFromUrl(url, videoId);

    return {
      id,
      url,
      code,
      episode,
      video_id: videoId,
      title: title || null,
      thumbnail: thumbnail || null,
      preview: preview || null,
      details: details || null,
      release_date: releaseDate || null,
      genres: genres,
    };
  }

  function isMetadataComplete(meta) {
    if (!meta) return false;
    // Consider complete if it has title and details
    return !!(meta.title && meta.details);
  }

  function reportCompleted(metadata) {
    log("✅ Complete extraction", metadata.video_id);
    chrome.runtime.sendMessage({ action: "videoCompleted", metadata });
  }

  function reportIncomplete(metadata) {
    log("⚠️ Incomplete extraction", metadata.video_id);
    chrome.runtime.sendMessage({
      action: "markVideoIncomplete",
      videoId: metadata.id,
      url: metadata.url,
    });
  }

  async function run() {
    log("Running single page extractor...");

    // Wait for DOM to be ready
    if (document.readyState !== "complete") {
      await new Promise((r) => window.addEventListener("load", r));
    }

    // Additional settle delay
    await new Promise((r) => setTimeout(r, 1500));

    let metadata = extractVideoMetadata();

    if (!metadata) {
      log("No metadata extracted");
      return;
    }

    if (isMetadataComplete(metadata)) {
      reportCompleted(metadata);
    } else {
      // Retry once after a short delay
      await new Promise((r) => setTimeout(r, 2000));
      const retryMeta = extractVideoMetadata();
      if (retryMeta && isMetadataComplete(retryMeta)) {
        reportCompleted(retryMeta);
      } else {
        reportIncomplete(retryMeta || metadata);
      }
    }
  }

  // Execute
  run();
})();

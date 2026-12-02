// Jet_Apps/web-extensions/smart-web-extensions/missav-video-details-extension/content_search_by_code.js
(function () {
  "use strict";

  // --- GUARD CLAUSE: Must be /en/search/ AND end with '-' (code search) ---
  const path = window.location.pathname;
  if (!path.includes("/en/search/")) return;

  // Get the last segment of the path
  const segments = path.split("/").filter((s) => s);
  const lastSegment = segments[segments.length - 1];

  // If it doesn't end with '-', it's a query search, not a code search
  if (!lastSegment || !lastSegment.endsWith("-")) {
    return;
  }

  const LOG_PREFIX = "[MissAV-Code-Search]";
  const DEBUG = true;

  function log(...args) {
    if (DEBUG) console.log(LOG_PREFIX, ...args);
  }

  // --- Regex Patterns (Mirroring run_missav_video_extractor.py) ---
  const THREE_PART_WITH_SUFFIX = /\b([a-z]+\d*-[a-z]+)-(\d+)(-[a-z0-9-]+)?\b/i;
  const TWO_PART_WITH_SUFFIX = /\b([a-z0-9]+)-(\d+)(-[a-z0-9-]+)?\b/i;
  const LETTERS_THEN_DIGITS = /\b([a-z]+)(\d{3,6})\b/i;
  const DIGITS_THEN_LETTERS = /\b(\d+[a-z]+)(\d{3,6})\b/i;

  function extractJavInfo(url, text) {
    let match = null;
    const patterns = [
      THREE_PART_WITH_SUFFIX,
      TWO_PART_WITH_SUFFIX,
      LETTERS_THEN_DIGITS,
      DIGITS_THEN_LETTERS,
    ];

    for (const pattern of patterns) {
      match = url.match(pattern);
      if (!match && text) {
        match = text.match(pattern);
      }
      if (match) break;
    }

    if (match) {
      const fullMatch = match[0].toLowerCase();
      if (fullMatch.includes("-")) {
        return {
          videoId: fullMatch,
          code: match[1].toLowerCase(),
          episode: match[2],
        };
      } else {
        return {
          videoId: fullMatch,
          code: match[1] ? match[1].toLowerCase() : null,
          episode: match[2] || null,
        };
      }
    }
    return { videoId: null, code: null, episode: null };
  }

  function generateIdFromUrl(url, videoId) {
    const inputStr = url || videoId;
    if (!inputStr) {
      return "unknown-" + Date.now();
    }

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
      hashVal = Math.imul(hashVal, 0x01000193) >>> 0; // Unsigned 32-bit multiply
    }

    // Convert to base36
    return "jav-" + (hashVal >>> 0).toString(36);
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
      const so = el.querySelector("source");
      if (so) {
        const ss = so.getAttribute("src");
        if (ss && isValidMediaUrl(ss)) return ss.trim();
      }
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

  function extractVideoMetadataFromSearch(code) {
    const t0 = performance.now();
    log(`Extracting metadata for code: ${code}`);

    const containers = document.querySelectorAll(".thumbnail.group");
    log(`Found ${containers.length} containers`);

    const items = [];
    const seenUrls = new Set();

    containers.forEach((container) => {
      try {
        // Find anchor with media
        let mediaAnchor = null;
        const anchors = container.querySelectorAll("a[href]");
        for (const a of anchors) {
          if (a.querySelector("video") || a.querySelector("img")) {
            mediaAnchor = a;
            break;
          }
        }
        if (!mediaAnchor) return;

        let rawUrl = mediaAnchor.getAttribute("href");
        if (!rawUrl) return;

        if (rawUrl.startsWith("/")) {
          rawUrl = window.location.origin + rawUrl;
        }

        const cleanUrl = rawUrl.split("#")[0].split("?")[0];
        if (seenUrls.has(cleanUrl)) return;
        seenUrls.add(cleanUrl);

        // Extract Title
        let title = "";
        const innerTitleLink = container.querySelector(
          ".text-sm.truncate a.text-secondary",
        );
        if (innerTitleLink) {
          title = innerTitleLink.innerText.trim();
        } else {
          // Fallback 1: Sibling
          const parent = container.parentElement;
          if (parent) {
            const siblingTitle = parent.querySelector(".text-sm.truncate a");
            if (siblingTitle) title = siblingTitle.innerText.trim();
          }

          // Fallback 2: Flex parent
          if (!title) {
            const flexParent = container.closest(".flex");
            if (flexParent) {
              const sideTitle = flexParent.querySelector(
                ".overflow-y-hidden a",
              );
              if (sideTitle) title = sideTitle.innerText.trim();
            }
          }

          // Fallback 3: Img Alt
          if (!title) {
            const img = container.querySelector("img");
            if (img) title = img.getAttribute("alt") || "";
          }
        }

        // Extract Thumbnail & Preview
        let thumbnail = null;
        let preview = null;

        const imgEl = container.querySelector("img");
        if (imgEl) {
          thumbnail = getSrcOrDataSrc(imgEl);
        }

        const videoEl = container.querySelector("video");
        if (videoEl) {
          const vSrc = getSrcOrDataSrc(videoEl);
          if (vSrc && vSrc.includes("preview.mp4")) {
            preview = vSrc;
          }
        }

        if (!preview && thumbnail) {
          preview = generatePreviewUrl(thumbnail);
        }

        // Extract JAV Info
        const javInfo = extractJavInfo(cleanUrl, title);
        if (!javInfo.videoId) {
          log(`Skipping item with no videoId: ${cleanUrl}`);
          return;
        }

        const id = generateIdFromUrl(cleanUrl, javInfo.videoId);

        items.push({
          id: id,
          url: cleanUrl,
          code: javInfo.code,
          episode: javInfo.episode,
          video_id: javInfo.videoId,
          title: title || null,
          thumbnail: thumbnail || null,
          preview: preview || null,
          details: null,
          release_date: null,
          genres: [],
        });
      } catch (e) {
        log(`Error parsing container:`, e);
      }
    });

    log(
      `Extracted ${items.length} items in ${(performance.now() - t0).toFixed(2)}ms`,
    );
    return { items, urls: items.map((i) => i.url) };
  }

  function getTotalPagesFromDom() {
    const container = document.querySelector(".hidden.md\\:flex");
    if (!container) return 1;

    const links = container.querySelectorAll('a[href*="page="]');
    if (links.length === 0) return 1;

    let maxPage = 1;
    links.forEach((l) => {
      const m = l.getAttribute("href").match(/[?&]page=(\d+)/);
      if (m) maxPage = Math.max(maxPage, parseInt(m[1], 10));
    });
    return maxPage;
  }

  // --- Panel UI Logic ---
  let panelElement = null;

  function createPanel(state) {
    if (panelElement) panelElement.remove();
    panelElement = document.createElement("div");
    panelElement.id = "missav-control-panel";
    panelElement.style.cssText = `
      position: fixed !important; top: 10px !important; left: 10px !important;
      background: rgba(0, 0, 0, 0.95) !important; color: white !important;
      padding: 15px !important; border-radius: 8px !important; z-index: 2147483647 !important;
      font-family: Arial, sans-serif !important; min-width: 300px !important;
      border: 2px solid #4CAF50 !important;
    `;
    document.body.appendChild(panelElement);
    updatePanelContent(state);
  }

  function updatePanelContent(state) {
    if (!panelElement) return;
    const statusColor = state.isRunning ? "#4CAF50" : "#f44336";
    const statusText = state.isRunning ? "RUNNING" : "STOPPED";

    panelElement.innerHTML = `
      <div style="margin-bottom:10px; display:flex; justify-content:space-between;">
        <h3 style="margin:0; color:#4CAF50;">MissAV Code Scraper</h3>
        <span style="background:${statusColor}; padding:2px 6px; border-radius:4px; font-size:11px;">${statusText}</span>
      </div>
      <div style="font-size:13px; line-height:1.6;">
        <div><strong>Code:</strong> ${state.code || "N/A"}</div>
        <div><strong>Page:</strong> ${state.totalPagesProcessed} / ${state.totalPages || "?"}</div>
        <div><strong>Videos Found:</strong> ${state.collectedCount || 0}</div>
        <div><strong>Pending Ingest:</strong> ${state.pendingIngestCount || 0}</div>
      </div>
      <button id="missav-toggle-btn" style="width:100%; margin-top:10px; padding:8px; background:${state.isRunning ? "#f44336" : "#4CAF50"}; color:white; border:none; border-radius:4px; cursor:pointer;">
        ${state.isRunning ? "Stop" : "Start"}
      </button>
    `;

    document.getElementById("missav-toggle-btn").onclick = () => {
      chrome.runtime.sendMessage({ action: "toggleState" });
    };
  }

  async function initializeBatchProcess(code, startPage) {
    log(`Initializing batch process for ${code} starting at page ${startPage}`);
    const totalPages = getTotalPagesFromDom();

    const baseUrl = `https://missav.ws/en/search/${code}-`;
    const pageUrls = [];
    // Generate URLs for all pages
    for (let i = 1; i <= totalPages; i++) {
      pageUrls.push(`${baseUrl}?page=${i}`);
    }

    chrome.runtime.sendMessage({
      action: "setPageQueue",
      pageUrls,
      totalPages,
    });

    // Extract current page items immediately
    const { items } = extractVideoMetadataFromSearch(code);
    chrome.runtime.sendMessage({
      action: "extractedVideos",
      items,
      pageNum: startPage,
    });
  }

  // --- Message Listeners ---
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message.action === "initializeBatchProcess") {
      createPanel(message.state);
      initializeBatchProcess(message.code, message.pageNum);
      sendResponse({ success: true });
    } else if (
      message.action === "updatePanel" ||
      message.action === "forceShowPanel"
    ) {
      if (!panelElement) createPanel(message.state);
      else updatePanelContent(message.state);
      sendResponse({ success: true });
    }
    return true;
  });

  // Auto-start if running state persists
  window.addEventListener("load", () => {
    setTimeout(() => {
      chrome.runtime.sendMessage(
        { action: "getProcessingState" },
        (response) => {
          if (response && response.state && response.state.isRunning) {
            const urlMatch = window.location.href.match(
              /\/en\/search\/([a-zA-Z0-9]+)-/,
            );
            if (urlMatch) {
              const code = urlMatch[1];
              const pageMatch = window.location.href.match(/[?&]page=(\d+)/);
              const pageNum = pageMatch ? parseInt(pageMatch[1]) : 1;
              createPanel(response.state);
              initializeBatchProcess(code, pageNum);
            }
          }
        },
      );
    }, 500);
  });
})();
